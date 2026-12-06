"""Proof of work: the evidence behind a task, gathered so approving is a JUDGEMENT and not
an act of faith. Every other agent runner asks you to trust the agent; this one asks you to
approve it - and an approval is only worth the evidence in front of it.

Nothing here is generated prose. Files come from git, tests from what the session actually
ran, timings from the run rows, CI from the checks API. A claim we cannot substantiate is
left OUT rather than guessed at: 'no test run detected' is information, 'probably fine' is
not.
"""
import json, os, re
from datetime import datetime
from loguru import logger
from . import spawn

# What a test run looks like on screen, per runner. Deliberately narrow: a line that only
# MENTIONS pytest is not a test result, and counting it as one would turn the card into a
# rubber stamp. Each pattern captures the numbers the runner itself printed.
TEST_LINES = [
    # pytest: "1 failed, 12 passed in 3.2s" / "322 passed in 100.54s" - the counts come in ANY
    # order (pytest puts failures first), read out below rather than by group position: a
    # passed-first pattern read every red run as green (audit 2026-09-02)
    (r'(?:\d+ (?:passed|failed|errors?|skipped|xfailed|xpassed|deselected|warnings?)(?:, )?)+ in [\d.]+s', 'pytest'),
    # jest/vitest: "Tests:  3 failed, 12 passed, 15 total"
    (r'Tests:\s+(?:(\d+) failed,\s+)?(\d+) passed', 'jest'),
    # go test
    (r'^(ok|FAIL)\s+\S+\s+[\d.]+s', 'go'),
    # dotnet: "Passed! - Failed: 0, Passed: 12"
    (r'(?:Passed|Failed)!\s*-\s*Failed:\s*(\d+),\s*Passed:\s*(\d+)', 'dotnet'),
    # cargo: "test result: ok. 42 passed; 0 failed; 1 ignored". One `cargo test` prints
    # one of these per binary AND a doc-tests one last, usually "0 passed; 0 failed", so
    # last-match-wins reported a green suite as 0/0. Summed across the final invocation
    # below instead.
    (r'test result: (?:ok|FAILED)\. (\d+) passed; (\d+) failed', 'cargo'),
    # maven/gradle surefire: "Tests run: 42, Failures: 0, Errors: 0, Skipped: 1" - errors
    # count as failures the way pytest's do, because both mean the suite is not green,
    # and Skipped is read so it does not land in `passed`: skips are neither, the way
    # they are everywhere else here. A reactor build prints one of these per module and
    # no build-wide total, so last-match-wins reports the final module only - with
    # --fail-at-end a red module 2 behind a green module 5 reads green. That is inherent
    # to matching the per-module line, and is this label's limit.
    (r'Tests run: (\d+), Failures: (\d+), Errors: (\d+)(?:, Skipped: (\d+))?', 'maven'),
    # rspec: "42 examples, 0 failures" (and "1 example, 1 failure"). Anchored, like go's,
    # because unanchored it read "we have 3 examples, 0 failures were seen in prod" as a
    # green run - rspec's own summary always starts at column 0.
    # pending is rspec's skip and is not a pass either.
    (r'^(\d+) examples?, (\d+) failures?(?:, (\d+) pending)?', 'rspec'),
    # phpunit, every ending it has in ONE alternation: "OK (42 tests, 108 assertions)",
    # the risky/skipped variant which is still a pass, and both red words. ERRORS!
    # matched nothing at all before, so a suite that errored looked like no test run.
    # One entry rather than three because tests_from returns on the first PATTERN that
    # matches anywhere - so split across three, the green ending sat above the red one
    # and a fixed-then-broken suite reported green. Last match must be the last run,
    # and that only holds while a runner has a single pattern.
    (r'(?:OK \(\d+ tests?, \d+ assertions?\)'
     r'|(?:OK, but [^\n]*|FAILURES|ERRORS)!\s*Tests: \d+,[^\n]*)', 'phpunit'),
    # plain unittest: the count and the verdict are on separate lines, and the count alone
    # is not a result - "Ran 42 tests" with no OK/FAILED after it is a run still going.
    # The verdict's parenthetical carries the counts, and reading them is the difference
    # between "3 failed" and "42 failed" on a card somebody trusts.
    (r'Ran (\d+) tests? in [\d.]+s\s+(OK[^\n]*|FAILED \([^)]*\))', 'unittest'),
]


def tests_from(text: str) -> dict:
    """What the session actually ran, read off the transcript. {ran, runner, passed, failed,
    line} - ran=False when nothing recognizable ran, which the card SAYS instead of hiding."""
    if not text: return {'ran': False}
    for pat, runner in TEST_LINES:
        m = None
        for m in re.finditer(pat, text, re.M): pass      # the LAST run is the current truth
        if not m: continue
        line = None                                      # cargo synthesises its own
        g = [x for x in m.groups() if x is not None]
        nums = [int(x) for x in g if str(x).isdigit()]
        if runner == 'pytest':
            counts = {k: int(n) for n, k in re.findall(r'(\d+) (passed|failed|errors?)', m.group(0))}
            passed, failed = counts.get('passed', 0), counts.get('failed', 0) + counts.get('error', 0) + counts.get('errors', 0)
        elif runner == 'jest':
            failed, passed = (nums[0], nums[1]) if len(nums) > 1 else (0, nums[0])
        elif runner == 'dotnet':
            failed, passed = (nums[0], nums[1]) if len(nums) > 1 else (0, 0)
        elif runner == 'cargo':
            # One `cargo test` prints a result per binary and a doc-tests result last,
            # normally 0/0, so the last line alone reported a green suite as 0 passed.
            # Sum backwards from the last result while the only thing between two of
            # them is cargo's own scaffolding - that keeps a whole invocation together
            # without swallowing an earlier, separate run, which would break the rule
            # that the last run is the truth.
            found = list(re.finditer(
                r'test result: (?:ok|FAILED)\. (\d+) passed; (\d+) failed', text))
            # Cargo's own noise between two results, each of which carries a tail:
            # "Doc-tests mycrate", "Running unittests src/lib.rs". Anything else
            # between them means a different invocation, and the later one wins.
            # `Compiling`/`Finished` are start-of-invocation markers - they never appear
            # BETWEEN the binaries of one `cargo test`, so they cannot help the case this
            # walk exists for, and they let two separate cargo runs be summed as one.
            # `test .*\.\.\.` rather than `test \S+ \.\.\.` because a doc-test's own
            # per-test line has spaces in its name: "test src/lib.rs - add (line 3) ... ok".
            # The diagnostic continuations are here because a rustc warning before the
            # doc-tests block would otherwise break the walk mid-invocation.
            same = re.compile(
                r'\s*(?:$|Running\b|Doc-tests\b'
                r'|running \d+ tests?\b|test .*\.\.\.'
                r'|warning:|error\[|note:|help:|-->|\d*\s*\||=\s)')
            def same_invocation(lines):
                # A failed binary prints a two-part report between result lines. The
                # first `failures:` opens test stdout/panic details (whose contents are
                # deliberately free-form); the second opens a list of indented test
                # names. Requiring both headings keeps arbitrary transcript text from
                # joining two separate cargo invocations.
                failure_sections = 0
                for candidate in lines:
                    if candidate.strip() == 'failures:':
                        failure_sections += 1
                        if failure_sections > 2:
                            return False
                    elif failure_sections == 1:
                        continue
                    elif failure_sections == 2 and re.match(r'[ \t]{4}\S', candidate):
                        continue
                    elif not same.match(candidate):
                        return False
                return failure_sections in (0, 2)

            def gap(before, after):
                # From the end of the line `before` sits on to the start of the
                # line `after` sits on: the matched text stops at "failed", and
                # the rest of its own line is not scaffolding.
                start = text.find('\n', before.end())
                start = len(text) if start < 0 else start + 1
                end = text.rfind('\n', 0, after.start())
                return text[start:end + 1] if end >= start else ''

            keep = [found[-1]]
            for n in range(len(found) - 1, 0, -1):
                lines = gap(found[n - 1], found[n]).splitlines()
                if not same_invocation(lines):
                    break
                keep.insert(0, found[n - 1])
            passed = sum(int(mm.group(1)) for mm in keep)
            failed = sum(int(mm.group(2)) for mm in keep)
            if not passed and not failed and len(keep) < len(found):
                # The walk stopped somewhere it could not account for and what is left
                # is cargo's doc-tests line, normally 0/0. Reporting that is worse than
                # the gap this module exists to close: `ran` would be True, the card
                # would not say "no test run detected", and the pill would render a
                # green "0 tests passed" over a suite whose real result we did not read.
                return {'ran': False}
            # `line` is the receipt printed under the pill, so for a summed invocation it
            # cannot be the last binary's own result - that would read "0 passed; 0
            # failed" beneath "42 tests passed".
            line = (m.group(0).strip()[:120] if len(keep) == 1 else
                    f'{len(keep)} cargo test binaries: {passed} passed; {failed} failed')
        elif runner == 'maven':
            # surefire's "Tests run" is the total, not the passes, and Skipped is part
            # of that total: "Tests run: 42, Failures: 0, Errors: 0, Skipped: 5" is 37
            # that ran, not 42 that passed.
            skipped = nums[3] if len(nums) > 3 else 0
            passed, failed = nums[0] - nums[1] - nums[2] - skipped, nums[1] + nums[2]
        elif runner == 'rspec':
            # pending is rspec's skip: "5 examples, 0 failures, 2 pending" is 3 that ran.
            pending = nums[2] if len(nums) > 2 else 0
            passed, failed = nums[0] - nums[1] - pending, nums[1]
        elif runner == 'phpunit':
            # Read off the matched ending itself rather than by group position, since one
            # pattern now covers all four of them. Errors and failures both mean not
            # green, and a run can print either or both.
            said = m.group(0)
            total = int((re.search(r'OK \((\d+) tests?', said)
                         or re.search(r'Tests: (\d+)', said)).group(1))
            hurt = sum(int(n) for n in re.findall(r'(?:Failures|Errors): (\d+)', said))
            skipped = sum(int(n) for n in re.findall(r'Skipped: (\d+)', said))
            passed, failed = total - hurt - skipped, hurt
        elif runner == 'unittest':
            # "FAILED (failures=1, errors=1, skipped=1)" over 5 tests is 2 passed and 2
            # failed, not 5 failed. Skips are neither, the way they are everywhere else
            # here. A card that says 42 failed when 3 did is the same trust problem as
            # the false gap this all exists to remove.
            # "expected failures=2" is unittest's xfail count and it prints on runs it
            # calls OK, so counting it turned a green run red - the sharpest version of
            # this bug, because an xfail is the one thing a suite marks as EXPECTED.
            total, verdict = nums[0], m.group(2)
            hurt = sum(int(n) for n in
                       re.findall(r'(?<!expected )(?:failures|errors)=(\d+)', verdict))
            skipped = sum(int(n) for n in re.findall(r'(?<!expected )skipped=(\d+)', verdict))
            if hurt or verdict.startswith('OK'):
                passed, failed = total - hurt - skipped, hurt
            else:
                # A FAILED with no counts in its parenthetical - "FAILED (unexpected
                # successes=1)" - is at least one failure, not all of them.
                passed, failed = total - skipped - 1, 1
        else:
            passed, failed = (0, 0) if m.group(1) == 'ok' else (0, 1)
        return {'ran': True, 'runner': runner, 'passed': passed, 'failed': failed,
                'line': line if line is not None else m.group(0).strip()[:120]}
    return {'ran': False}


def files_from(diff: str) -> list:
    """[{path, added, removed}] straight out of a unified diff - what MOVED, per git, not
    per the agent's account of itself."""
    return [{k: f[k] for k in ('path', 'added', 'removed')} for f in split_files(diff)]


def split_files(diff: str) -> list:
    """The same walk, keeping each file's own PATCH: a five-file change reviews as five
    things you open one at a time, not one wall you scroll past. Everything before the first
    'diff --git' (git prints nothing there, but a --no-index run can) is dropped."""
    out, cur = [], None
    for l in (diff or '').splitlines():
        if l.startswith('diff --git'):
            cur = {'path': l.split(' b/')[-1].strip(), 'added': 0, 'removed': 0, 'lines': []}
            out.append(cur)
        if cur is None: continue
        cur['lines'].append(l)
        if l.startswith('+') and not l.startswith('+++'): cur['added'] += 1
        elif l.startswith('-') and not l.startswith('---'): cur['removed'] += 1
    for f in out:
        f['patch'] = '\n'.join(f.pop('lines'))
        # git says "Binary files a/x and b/x differ" and stops - there is no patch to read,
        # and a row that opens onto nothing is worse than one that says why
        f['binary'] = not f['added'] and not f['removed'] and 'Binary files' in f['patch']
    return out


# A generated bundle is not a review. Past this the file is listed with its counts and the
# patch is withheld, because nobody reads a 200k-character diff and pretending otherwise
# just makes the panel unusable for the files that DO matter.
MAX_PATCH = 200_000


def _git(cwd, *args, ok=(0,)):
    """git, tolerating the exit codes that are not failures: `diff --no-index` returns 1 when
    the files DIFFER, which is the entire question we are asking it."""
    import subprocess
    try:
        p = spawn.run(['git', '-C', cwd, *args], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=30)
        return p.stdout if p.returncode in ok else ''
    except Exception as e:
        logger.warning(f'git {" ".join(args)} in {cwd} failed: {e}')
        return ''


def push_base(cwd: str) -> tuple:
    """What a push would measure against, and how many commits are already stacked on it.

    HEAD was the wrong answer and the panel proved it: an agent that finishes its work with
    `git commit` - which is what CODING.md tells it to do, commit locally and stop - left the
    reviewer saying "the working tree is clean" over a completed job. Committed-but-unpushed
    IS what a push carries. So the base is the upstream branch when the checkout tracks one,
    and only a checkout with nowhere to push falls back to HEAD.
    """
    up = _git(cwd, 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{upstream}').strip()
    if not up: return 'HEAD', 0, ''
    ahead = _git(cwd, 'rev-list', '--count', f'{up}..HEAD').strip()
    return up, int(ahead or 0), up


# UNTRACKED CACHE A RUN LEAVES BEHIND IS NOT WORK (B23, the email walk 2026-10-29): running the tests wrote __pycache__ and .pytest_cache,
# and Review changes counted them as "3 changed file(s) from other work". Told by the PATH - the tools' own cache folders and compiled
# files, and any folder carrying the Cache Directory Tagging spec's CACHEDIR.TAG - never by what a file says.
CACHE_DIRS = frozenset(('__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache', '.hypothesis', '.tox', '.nox'))
CACHE_EXT = ('.pyc', '.pyo')


def is_cache(cwd: str, path: str) -> bool:
    parts = str(path or '').replace('\\', '/').strip('/').split('/')
    if any(p in CACHE_DIRS for p in parts[:-1]) or parts[-1].endswith(CACHE_EXT) or parts[-1] == 'CACHEDIR.TAG': return True
    return any(os.path.isfile(os.path.join(cwd, *parts[:i], 'CACHEDIR.TAG')) for i in range(1, len(parts)))


START_KEY = 'agent_head'


def _head(cwd: str) -> str: return _git(cwd, 'rev-parse', '--verify', '-q', 'HEAD').strip()


def mark_start(store, task_id: int, cwd: str) -> str:
    """Where HEAD stood in `cwd` when this task's agent FIRST worked there - kept on the task (a setting per task, one entry per
    checkout), never moved by a later session: a Continue's commits are the task's too. '' when it is no git checkout."""
    from . import blackboard
    try:
        if not (cwd and os.path.isdir(cwd)): return ''
        key, at = f'{START_KEY}:{int(task_id)}', blackboard.norm(cwd)
        try: marks = json.loads(store.get_setting(key) or '{}') or {}
        except (TypeError, ValueError): marks = {}
        if isinstance(marks.get(at), dict) and marks[at].get('head'): return marks[at]['head']
        head = _head(cwd)
        if not head: return ''
        marks[at] = {'head': head, 'at': datetime.now().isoformat(sep=' ', timespec='seconds')}
        store.set_setting(key, json.dumps(marks), 'agent')
        return head
    except Exception as e:
        logger.debug(f'proof: no start mark for task {task_id} - {e}'); return ''


def started_at(store, task_id: int, cwd: str) -> dict:
    """{'head', 'at'} mark_start kept for this task in this checkout, or {}."""
    from . import blackboard
    try: return (json.loads(store.get_setting(f'{START_KEY}:{int(task_id)}') or '{}') or {}).get(blackboard.norm(cwd)) or {}
    except (TypeError, ValueError, AttributeError): return {}


def start_head(store, task_id: int, cwd: str) -> str:
    """The task's start mark in this checkout when HEAD has moved on from it (commits since), else ''."""
    head = started_at(store, task_id, cwd).get('head') or ''
    return head if head and _git(cwd, 'rev-list', '--count', f'{head}..HEAD').strip() not in ('', '0') else ''


def _shared_since(store, task_id: int, cwd: str, since: str) -> bool:
    """Did another task's agent work in this checkout since `since`? Then a commit there is not this task's by its timing alone."""
    from . import blackboard, terminal as hub_term
    me = blackboard.norm(cwd)
    if any(getattr(x, 'task_id', None) not in (None, task_id) and blackboard.norm(getattr(x, 'cwd', '')) == me
           for x in list(hub_term.SESSIONS.values())): return True
    rows = store._rows('SELECT TaskId, Cwd FROM transcript WHERE TaskId<>? AND CreatedAt>=?', (task_id, since or ''))
    return any(blackboard.norm(r.get('Cwd') or '') == me for r in rows)


def working_diff(cwd: str, base: str = None) -> str:
    """Everything a push would carry: commits made and not pushed, edits not committed, and
    files the agent created that git has never seen. Three questions, because `git diff HEAD`
    answers only the middle one - it goes quiet the moment work is committed, and says nothing
    ever about an untracked file."""
    import os
    if not cwd or not os.path.isdir(cwd): return ''
    base = base or push_base(cwd)[0]                           # ...or from where the task's agent started (review, B23)
    out = [_git(cwd, 'diff', base)]                            # committed, staged and unstaged
    status = _git(cwd, 'status', '--porcelain', '-uall')       # -uall: a new FOLDER lists its files
    for line in status.splitlines():
        if not line.startswith('??'): continue
        path = line[3:].strip().strip('"')
        if is_cache(cwd, path): continue                       # a run's cache is not work (B23)
        # '/dev/null' is git's own spelling for the empty side, understood on Windows too
        out.append(_git(cwd, 'diff', '--no-index', '--', '/dev/null', path, ok=(0, 1)))
    return '\n'.join(x for x in out if x.strip())


def _rel(cwd: str, path: str) -> str:
    """A tool call's file path as git names it: relative to the checkout, forward slashes; '' when it is outside it."""
    p = str(path or '').strip()
    if not p: return ''
    if os.path.isabs(p):
        try: p = os.path.relpath(os.path.realpath(p), os.path.realpath(cwd))
        except ValueError: return ''          # another drive
    p = p.replace('\\', '/')
    return '' if p.startswith('../') or p == '..' else p


def touched_by(store, task_id: int, cwd: str) -> tuple:
    """(paths this task's agents changed, attributed unpushed commits) - the task's OWN footprint
    in a checkout other tasks share. Paths come from the sessions' dirty-now-minus-dirty-at-open
    snapshot (the Board's file chips) and headless traces; commits are the unpushed ones that
    name the task or touch those paths. A TQ-0224 that only ran a database update has no
    footprint, and its drawer used to show two other tasks' commits as if it had written them."""
    from . import terminal as hub_term, blackboard
    from .store import task_ref
    me = blackboard.norm(cwd)
    paths, known = set(), False
    for x in list(hub_term.SESSIONS.values()):
        if getattr(x, 'task_id', None) == task_id and blackboard.norm(getattr(x, 'cwd', '')) == me:
            known = True
            try: paths.update(x.files())
            except Exception: pass
            # ...and every file the agent EDITED, by its own tool calls (the witness, fed by its hooks). dirty-now-minus-dirty-at-open
            # alone lost a file the task's own earlier session had left dirty: TQ-0930's real change was not in its drawer (2026-10-01)
            edited = getattr(getattr(x, 'witness', None), 'files', None)
            if isinstance(edited, dict): paths.update(p for p in (_rel(cwd, f) for f in list(edited)) if p)
    for r in store.list_runs(task_id):
        if r.get('TraceJson'): known = True
        paths.update(blackboard.trace_files(r.get('TraceJson')))
    base, _ahead, up = push_base(cwd)
    commits = []
    # ...and SINCE THE AGENT STARTED HERE (B23, the email walk 2026-10-29): a checkout with no upstream had no unpushed range at all, so
    # the agent's own committed fix was nobody's and the drawer said "changed no files". Every commit after the task's start mark is its
    # own while no other task's agent has worked in the checkout since; on a shared one the rule below decides, as for unpushed ones
    start = start_head(store, task_id, cwd)
    alone = bool(start) and not _shared_since(store, task_id, cwd, started_at(store, task_id, cwd).get('at') or '')
    ranges = [r for r in (f'{up}..HEAD' if up else '', f'{start}..HEAD' if start else '') if r]
    if ranges:
        ref, seen = task_ref(task_id), set()
        log = '\x1e'.join(_git(cwd, 'log', '--format=%x1e%H%x1f%s', '--name-only', r) for r in ranges)
        mine = set(_git(cwd, 'rev-list', f'{start}..HEAD').split()) if alone else set()
        for chunk in log.split('\x1e'):
            if not chunk.strip(): continue
            head, _, body = chunk.partition('\n')
            sha, _, subj = head.partition('\x1f')
            files = {l.strip() for l in body.splitlines() if l.strip()}
            if sha in seen: continue
            seen.add(sha)
            # ITS OWN: the commit names the task, or EVERY file in it is one the task changed. One shared file was enough, and then
            # all the commit's files joined the task's - another task's fix (two transforms and the test file both had touched)
            # showed as "1 commit of its own" in TQ-0930's drawer (the owner, 2026-10-01: "these are the wrong changes")
            if sha in mine or ref in subj or (files and files <= paths):
                commits.append({'sha': sha[:10], 'subject': subj[:120], 'files': sorted(files)})
                paths.update(files)
    return sorted(paths), commits, known


_GH_ITEM = re.compile(r'^gh:(?P<repo>[^#\s]+)#(?P<n>\d+)$')

def pr_of(store, task_id: int):
    """(repo, number) when this task IS a pull request from the GitHub connector - its first
    message is the PR item (ExternalId gh:<repo>#<n>, body opening '[pull request by') - else None."""
    for m in store.list_messages(task_id):
        hit = _GH_ITEM.match(str(m.get('ExternalId') or ''))
        if hit and is_pull(m): return hit.group('repo'), int(hit.group('n'))
    return None


def is_pull(m: dict) -> bool:
    "Is this stored line a GitHub pull request item - the head line channels.py writes on it (a marker the app wrote, never the author's words)."
    return m.get('Channel') == 'github' and str(m.get('BodyText') or '').lstrip().lower().startswith('[pull request by')


def review(store, task_id: int, scope: str = 'task') -> dict:
    """What THIS task changed in its checkout, per file, for the look you take before anything
    is pushed - or, with scope='checkout', everything a push would carry (the old view, still
    right when one agent owns the checkout). The live session's OWN cwd is the truth when there
    is one - it is where the agent is actually typing, and it beats any tag or map."""
    from . import terminal as hub_term
    t = store.get_task(task_id) or {}
    # a task that IS a pull request reviews the PR's diff - the contributor's change - by
    # default; the checkout scopes stay one click away for what the agent itself did
    pr = pr_of(store, task_id)
    if pr and scope != 'checkout':
        repo_, n = pr
        try:
            from .github import pr_diff
            c = store.github_for(repo_, with_secret=True) or {}
            if not c.get('Secret'): raise RuntimeError('no GitHub token on the card')
            files = split_files(pr_diff(c['Secret'], repo_, n))
            for f in files:
                if len(f['patch']) > MAX_PATCH: f['patch'], f['truncated'] = '', True
            return {'cwd': None, 'repo': repo_, 'branch': None, 'scope': 'pr', 'pr': {'repo': repo_, 'number': n, 'url': f'https://github.com/{repo_}/pull/{n}'},
                    'ahead': 0, 'upstream': '', 'files': files, 'commits': [], 'note': '' if files else 'The pull request has no file changes.',
                    'checkout_files': None, 'added': sum(f['added'] for f in files), 'removed': sum(f['removed'] for f in files)}
        except Exception as e:
            logger.warning(f'PR diff for task {task_id} failed: {e}')
            pr_err = f'Could not fetch the pull request diff ({str(e)[:120]}) - showing the checkout instead.'
    else: pr_err = ''
    repo = (re.search(r'repo:([^\s,]+)', str(t.get('Tags') or '')) or [None, None])[1]
    sess = hub_term.for_task(task_id)
    cwd = (sess or {}).get('cwd') or (hub_term.path_for_repo(store, repo) if repo else None)
    if not cwd:
        return {'cwd': None, 'repo': repo, 'files': [], 'scope': scope, 'pr': {'repo': pr[0], 'number': pr[1]} if pr else None,
                'why': (pr_err + ' ' if pr_err else '') + 'no checkout for this task yet - start a session, or pick the repository '
                       'from the task menu, and the changes show up here'}
    base, ahead, upstream = push_base(cwd)
    whole = split_files(working_diff(cwd))
    commits, note = [], ''
    if scope == 'checkout': files = whole
    else:
        paths, commits, known = touched_by(store, task_id, cwd)
        if not known:
            # no session on record for this task (reaped, or never one here): the footprint is
            # UNKNOWN, not empty - show everything and say why, rather than a false "nothing"
            scope, files = 'checkout', whole
            note = 'No session on record for this task, so this is the whole checkout - some of it may be other work.'
        else:
            # the task's own commits are IN its diff (B23): measured from where its agent started when HEAD has moved since -
            # a checkout with nowhere to push diffed against HEAD and showed nothing of a committed fix
            start = start_head(store, task_id, cwd)
            files = [f for f in (split_files(working_diff(cwd, start)) if start else whole) if f['path'] in set(paths)]
        others = sum(f['path'] not in set(paths) for f in whole) if known else 0
        if known: note = ('' if files else
                f'This task changed no files in this checkout' + (f' - it has {len(commits)} commit(s) of its own but nothing uncommitted' if commits else '')
                + '.' + (f' The checkout carries {others} changed file(s)' + (f' and {ahead - len(commits)} unpushed commit(s)' if ahead - len(commits) > 0 else '')
                         + ' from other work.' if (others or ahead - len(commits) > 0) else ''))
    for f in files:
        if len(f['patch']) > MAX_PATCH: f['patch'], f['truncated'] = '', True
    if pr_err: note = (pr_err + ' ' + note).strip()
    return {'cwd': cwd, 'repo': repo, 'branch': _git(cwd, 'rev-parse', '--abbrev-ref', 'HEAD').strip(), 'scope': scope,
            'pr': {'repo': pr[0], 'number': pr[1], 'url': f'https://github.com/{pr[0]}/pull/{pr[1]}'} if pr else None,
            # what the diff is measured AGAINST, said out loud: "3 commits ahead of origin/main"
            # is the difference between a clean tree and a finished job nobody has pushed
            'ahead': ahead, 'upstream': upstream, 'files': files, 'commits': commits, 'note': note,
            'checkout_files': len(whole),
            'added': sum(f['added'] for f in files), 'removed': sum(f['removed'] for f in files)}


def _secs(a, b):
    try:
        return max(0, int((datetime.fromisoformat(str(b).replace(' ', 'T'))
                           - datetime.fromisoformat(str(a).replace(' ', 'T'))).total_seconds()))
    except (ValueError, TypeError):
        return None


def gather(store, task_id: int) -> dict:
    """The whole card for one task. Cheap enough to call on every panel open."""
    from . import terminal as hub_term
    t = store.get_task(task_id) or {}
    runs = store.list_runs(task_id)
    diff = next((r['DiffText'] for r in runs if r.get('DiffText')), '')
    transcript, agent, _sid = '', None, None
    try: transcript, agent, _sid = hub_term.transcript_for(store, task_id)
    except Exception as e: logger.warning(f'proof: transcript for {task_id} failed: {e}')
    # the agent's own report is a CLAIM; it sits beside the evidence, never as evidence
    from .wrapup import is_report
    rep = next((c['Body'] for c in reversed(store.list_comments(task_id)) if is_report(c.get('Body'))), None)
    attempts = [{'run': r['RunId'], 'agent': r.get('AgentName'), 'status': r.get('Status'),
                 'started': r.get('StartedAt'), 'seconds': _secs(r.get('StartedAt'), r.get('FinishedAt') or r.get('UpdatedAt')),
                 'error': (r.get('LastError') or '')[:200] or None} for r in runs]
    files = files_from(diff)
    return {
        'taskId': task_id, 'title': t.get('Title'), 'status': t.get('Status'), 'agent': agent,
        'files': files,
        'diffstat': {'files': len(files), 'added': sum(f['added'] for f in files),
                     'removed': sum(f['removed'] for f in files)},
        'tests': tests_from(transcript),
        'attempts': attempts,
        'seconds': _secs(t.get('CreatedAt'), t.get('ClosedAt') or t.get('UpdatedAt')),
        'reported': bool(rep),
        'ci': ci_state(store, task_id),
        # the card's button has to say what it will actually DO, and that is the owner's setting
        'flow': store.get_setting('git_flow', 'pr'),
        # said plainly so a thin card cannot be mistaken for a clean one
        'gaps': [g for g in (
            'no file changes recorded - the agent may not have committed, or only read'
            if not files else None,
            'no test run detected in the session' if not tests_from(transcript).get('ran') else None,
            'not landed anywhere yet - no pull request and nothing pushed'
            if not ci_state(store, task_id) else None,
        ) if g],
    }


def ci_state(store, task_id: int):
    """Where this task's work landed and what CI made of it - a pull request or a direct
    push onto the default branch (see ci.py). None when it has not landed anywhere, which
    is an absence, not a failure."""
    from .ci import landing_of
    at = landing_of(store, task_id)
    if not at: return None
    return {'kind': at.get('kind'), 'repo': at.get('repo'), 'number': at.get('number'),
            'branch': at.get('branch'), 'sha': (at.get('sha') or '')[:7], 'commits': at.get('commits'),
            'url': at.get('url'), 'state': at.get('state'), 'checks': at.get('checks'),
            'checkedAt': at.get('checked_at')}
